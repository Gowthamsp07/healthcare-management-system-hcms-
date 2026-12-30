$(document).ready(function () {

    var table

    function reloadRows() {
        if (table) table.destroy();
        $('#datatable4 tbody').empty();
        getUndergoes();
    }

    function deleteUndergoes(record) {
        swal({title:'Delete this care record?', text:'The matching care journey record will be removed.', type:'warning', showCancelButton:true, confirmButtonText:'Delete'}, function (confirmed) {
            if (!confirmed) return;
            $.ajax({url:'undergoes/' + record.pat_id, method:'DELETE', contentType:'application/json', data:JSON.stringify({proc_code:record.proc_code,u_date:record.u_date})}).done(reloadRows);
        });
    }

    function updateUndergoes(data, id) {
        $.ajax({url:'undergoes/' + id, method:'PUT', contentType:'application/json', data:JSON.stringify(data)}).done(function () {
            $('.modal.in').modal('hide');
            reloadRows();
        });
    }

    function addUndergoes(data) {

        var settings = {
            "async": true,
            "crossDomain": true,
            "url": "undergoes",
            "method": "POST",
            "headers": {
                "content-type": "application/json",
                "cache-control": "no-cache",
                "postman-token": "2612534b-9ccd-ab7e-1f73-659029967199"
            },
            "processData": false,
            "data": JSON.stringify(data)
        }

        $.ajax(settings).done(function (response) {
            $('.modal.in').modal('hide')
            $.notify("Undergoes Added Successfully", { "status": "success" });
            table.destroy();
            $('#datatable4 tbody').empty(); // empty in case the columns change
            getUndergoes()
        });

    }

    function getUndergoes() {

        var settings = {
            "async": true,
            "crossDomain": true,
            "url": "undergoes",
            "method": "GET",
            "headers": {
                "cache-control": "no-cache"
            }
        }

        $.ajax(settings).done(function (response) {



            table = $('#datatable4').DataTable({
                "bDestroy": true,
                'paging': true, // Table pagination
                'ordering': true, // Column ordering
                'info': true, // Bottom left status text
                aaData: response,
                "aaSorting": [],
                aoColumns: [
                    {
                        mData: 'doc_id'
                    },
                    {
                        mData: 'doc_first_name'
                    },
                    {
                        mData: 'doc_last_name'
                    },
                    {
                        mData: 'pat_id'
                    },
                    {
                        mData: 'pat_first_name'
                    },
                    {
                        mData: 'pat_last_name'
                    },
                    {
                        mData: 'proc_code'
                    },
                    {
                        mData: 'u_date'
                    },
                    {
                        mData: 'nur_id'
                    },
                    {
                        mData: 'nur_first_name'
                    },
                    {
                        mData: 'nur_last_name'
                    },
                    {
                        mData: 'room_no'
                    }
                ]
            });
            $('#datatable4 tbody').on('click', '.delete-btn', function () {
                var data = table.row($(this).parents('tr')).data();
                deleteUndergoes(data)

            });
            $('.btn-edit').one("click", function (e) {
                var data = table.row($(this).parents('tr')).data();
                $('#myModal').modal().one('shown.bs.modal', function (e) {
                    for (var key in data) {
                        $("[name=" + key + "]").val(data[key])
                    }
                    $("#savetheundergoes").off("click").on("click", function (e) {
                        var instance = $('#detailform').parsley();
                        instance.validate()
                        if (instance.isValid()) {
                            jsondata = $('#detailform').serializeJSON();
                            updateUndergoes(jsondata, data.pat_id)
                        }

                    })
                })



            });

        });


    }




    $("#addUndergoes").click(function () {
        $('#detailform input,textarea').val("")
        $('#myModal').modal().one('shown.bs.modal', function (e) {

            $(".form_datetime").datetimepicker({
                format: 'yyyy-mm-dd hh:ii:ss',
                startDate: new Date(),
                initialDate: new Date()
            });
            $("#savetheundergoes").off("click").on("click", function (e) {
                var instance = $('#detailform').parsley();
                instance.validate()
                if (instance.isValid()) {
                    jsondata = $('#detailform').serializeJSON();
                    addUndergoes(jsondata)
                }

            })

        })

    })


    getUndergoes()
})



